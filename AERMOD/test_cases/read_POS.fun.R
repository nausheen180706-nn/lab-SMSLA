

#function to read AERMOD fortran post (.PST) file
print("read_POS.fun.R")
read_POS.fun <- function(infile){
   post_data <- read.table(file=infile,skip=8,col.names=c("Xcoord","Ycoord","avgconc","Zelev","Zhill","Zflag",
                                                           "avgtime","group","date","netID"),fill=TRUE)

   return(post_data)
}